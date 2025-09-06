import pandas as pd
import os
import argparse

# Set up argument parsing
parser = argparse.ArgumentParser(description="Reverse CSV row order and save to a specified directory.")
parser.add_argument('--csv', type=str, required=True, help="Path to the input CSV file.")
args = parser.parse_args()

# Define file paths based on the input argument
input_file_path = args.csv
output_directory = '/home/breath/f1tneth_ws/racelines/iccas'
output_file_name = f"reversed_{os.path.basename(input_file_path)}"
output_file_path = os.path.join(output_directory, output_file_name)

# Check if the output directory exists; create it if it doesn't
os.makedirs(output_directory, exist_ok=True)

# Read, reverse, and save the CSV file
try:
    data = pd.read_csv(input_file_path)
    reversed_data = data.iloc[::-1].reset_index(drop=True)
    reversed_data.to_csv(output_file_path, index=False)
    print(f"Reversed file saved successfully at {output_file_path}")
except Exception as e:
    print(f"An error occurred: {e}")
